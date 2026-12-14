<?php
/**
 * WP-CLI only. Refuses non-local WordPress installations and non-laboratory databases.
 * Usage: wp eval-file scripts/woo-fixtures.php
 */
if ( ! defined( 'WP_CLI' ) || ! WP_CLI || 'local' !== wp_get_environment_type()
    || '127.0.0.1' !== wp_parse_url( get_site_url(), PHP_URL_HOST )
    || 'TradeCore Local Lab' !== get_bloginfo('name') || 'trade' !== DB_NAME ) {
    throw new RuntimeException( 'Requires a fresh, loopback-only TradeCore Local Lab.' );
}
if ( ! class_exists( 'WooCommerce' ) ) {
    throw new RuntimeException( 'Activate WooCommerce first.' );
}
update_option( 'woocommerce_currency', 'RUB' );
update_option( 'woocommerce_manage_stock', 'yes' );
update_option( 'woocommerce_coming_soon', 'no' );
$ids = array();
for ( $i = 1; $i <= 10; $i++ ) {
    $sku = sprintf( 'WC-%03d', $i );
    $id = wc_get_product_id_by_sku( $sku );
    if ( ! $id ) {
        $p = new WC_Product_Simple();
        $p->set_sku( $sku );
        $p->set_name( sprintf( 'Vector Cable %02d', $i ) );
        $p->set_regular_price( (string) ( 400 + $i * 10 ) );
        $p->set_manage_stock( true );
        $p->set_stock_quantity( 10 + $i );
        $p->set_status( 'publish' );
        $id = $p->save();
    }
    $ids[] = $id;
}
if ( ! wc_get_orders( array( 'limit' => 1, 'return' => 'ids' ) ) ) {
    for ( $i = 0; $i < 3; $i++ ) {
        $order = wc_create_order();
        $order->add_product( wc_get_product( $ids[ $i ] ), 1 );
        $order->set_currency( 'RUB' );
        $order->set_created_via( 'tradecore-lab' );
        $order->calculate_totals();
        $order->save();
    }
}
WP_CLI::success( sprintf( 'Fixtures ready on WordPress %s · WooCommerce %s', get_bloginfo('version'), WC_VERSION ) );
